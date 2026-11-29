"""Treina uma versão do modelo com as respostas que você aprovou (👍) no Lumen. GRÁTIS no Google Colab.

ATENÇÃO: este script segue os notebooks oficiais do Unsloth (unsloth.ai/docs), mas NÃO foi rodado no ambiente
onde o Lumen foi feito (não havia placa de vídeo). Se uma versão nova do Unsloth mudar algum nome, siga o notebook
oficial "Qwen3 Conversational" e use apenas a parte de carregar o seu arquivo lumen_treino.jsonl.

Passo a passo:
1. No Lumen: Ajustes → Treinar → "Baixar exemplos" (arquivo lumen_treino.jsonl).
2. Abra https://colab.research.google.com, crie um notebook e mude o ambiente para GPU T4 (Ambiente de execução →
   Alterar tipo → T4 GPU). É grátis, com limite de uso por dia.
3. Envie lumen_treino.jsonl e este arquivo pela barra lateral (ícone de pasta).
4. Numa célula, rode:   !pip install unsloth
5. Em outra célula:     !python treinar_colab.py
6. No fim, baixe a pasta "lumen_pessoal_gguf" (ou o arquivo .gguf e o Modelfile) para o computador onde roda o Ollama e,
   dentro dela, rode:   ollama create lumen-pessoal -f Modelfile
7. No Lumen, escolha "lumen-pessoal" no topo da tela e compare com o modelo original.
"""
import glob
import json
import os
import sys

BASE = os.getenv("BASE", "unsloth/Qwen3-8B")  # cabe na T4 grátis; com GPU maior, tente unsloth/Qwen3-14B
DADOS = os.getenv("DADOS", "lumen_treino.jsonl")
EPOCAS = float(os.getenv("EPOCAS", "2"))
SAIDA = "lumen_pessoal"

exemplos = [json.loads(l) for l in open(DADOS, encoding="utf-8") if l.strip()]
print(f"{len(exemplos)} exemplos aprovados.")
if len(exemplos) < 30:
    print("Poucos exemplos: com menos de uns 50 a 100, o treino quase não muda nada (ou piora). Continue usando o"
          " Lumen e marcando 👍 nas boas respostas.")
    if os.getenv("FORCAR") != "1":
        sys.exit(1)

from unsloth import FastLanguageModel  # noqa: E402
from unsloth.chat_templates import train_on_responses_only  # noqa: E402
from datasets import Dataset  # noqa: E402
from trl import SFTConfig, SFTTrainer  # noqa: E402

modelo, tokenizer = FastLanguageModel.from_pretrained(model_name=BASE, max_seq_length=4096, load_in_4bit=True)
modelo = FastLanguageModel.get_peft_model(
    modelo, r=16, lora_alpha=16, lora_dropout=0, bias="none", use_gradient_checkpointing="unsloth", random_state=3407,
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
)

textos = [tokenizer.apply_chat_template(e["messages"], tokenize=False, add_generation_prompt=False) for e in exemplos]
dados = Dataset.from_dict({"text": textos})

treinador = SFTTrainer(
    model=modelo, tokenizer=tokenizer, train_dataset=dados,
    args=SFTConfig(dataset_text_field="text", per_device_train_batch_size=2, gradient_accumulation_steps=4,
                   warmup_steps=5, num_train_epochs=EPOCAS, learning_rate=2e-4, logging_steps=5, optim="adamw_8bit",
                   weight_decay=0.01, lr_scheduler_type="linear", seed=3407, output_dir="saida", report_to="none"),
)
# aprende só com as respostas do assistente, não com as perguntas
treinador = train_on_responses_only(treinador, instruction_part="<|im_start|>user\n", response_part="<|im_start|>assistant\n")
treinador.train()

modelo.save_pretrained_gguf(SAIDA, tokenizer, quantization_method="q4_k_m")
arquivos = sorted(glob.glob("**/*.gguf", recursive=True), key=os.path.getmtime)
if not arquivos:
    sys.exit("Não achei o arquivo .gguf gerado. Veja as mensagens acima.")
gguf = arquivos[-1]
pasta = os.path.dirname(gguf) or "."
with open(os.path.join(pasta, "Modelfile"), "w", encoding="utf-8") as f:
    f.write(f"FROM ./{os.path.basename(gguf)}\nPARAMETER temperature 0.6\n")
print(f"\nPronto: {gguf}\nBaixe a pasta '{pasta}' e rode nela:  ollama create lumen-pessoal -f Modelfile")
