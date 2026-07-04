class Parser:
    def __init__(self, tokens):

        self.tokens = tokens
        self.atual = 0
        self.erros = []
        self.tabela_simbolos=[]
        self.erros_semanticos =[]
        self.escopo=["global"]
        self.contador_escopo=0
        #PARA GERAÇÃO DE CÓDIGO
        self.secao_data=[".data"]
        self.secao_text = [".text"]
        self.regs_livres=[f"$t{i}" for i in range(10)]
        self.contador_if = 0
        self.contador_for = 0
        self.contador_while = 0

    def alocar_reg(self):
        return self.regs_livres.pop(0)
    
    def liberar_reg(self,reg):
        self.regs_livres.insert(0,reg)
    
    
    
    # =====================================================
    # GERENCIAMENTO DE ESCOPO E SÍMBOLOS
    # =====================================================

    def escopo_atual(self):
        return self.escopo[-1]

    def novo_escopo(self, nome="bloco"):
        self.contador_escopo += 1
        self.escopo.append(f"{nome}_{self.contador_escopo}")

    def sair_escopo(self):
        if len(self.escopo) > 1:
            self.escopo.pop()

    def buscar_simbolo(self, nome):
        # Procura do escopo mais interno para o mais externo
        for escopo in reversed(self.escopo):
            for s in self.tabela_simbolos:
                if s["nome"] == nome and s["escopo"] == escopo:
                    return s
        return None

    # =====================================================
    # Funcionalidades
    # =====================================================

    def analisaToken(self):

        if self.atual >= len(self.tokens):
            return self.tokens[-1]
        return self.tokens[self.atual]

    def acabou(self):
        return self.analisaToken().tipo == "EOF"

    def avancar(self):
        if not self.acabou():
            self.atual += 1

        return self.tokens[max(0, self.atual - 1)]

    def verificar(self, tipo):
        return self.analisaToken().tipo == tipo

    def match(self, *tipos):
        for tipo in tipos:
            if self.verificar(tipo):
                self.avancar()
                return True
        return False

    def consumir(self, tipo, mensagem):
        if self.verificar(tipo):
            return self.avancar()

        token = self.analisaToken()

        if token.tipo == "EOF":
            erro = (
                f"[ERRO SINTÁTICO] "
                f"Fim inesperado do arquivo. "
                f"{mensagem}"
            )
        else:
            erro = (
                f"[ERRO SINTÁTICO] "
                f"Linha {token.linha}, coluna {token.coluna}: "
                f"{mensagem}. "
                f"Encontrado '{token.lexema}'"
            )

        self.erros.append(erro)

        self.sincronizar()

        return None

    # =====================================================
    # RECUPERAÇÃO DE ERRO
    # =====================================================

    def sincronizar(self):
        self.avancar()
        while not self.acabou():
            if self.analisaToken().tipo == "SEMICOLON":
                self.avancar()
                return

            if self.analisaToken().tipo in (
                "IF",
                "ELSE",
                "WHILE",
                "FOR",
                "RETURN",
                "INT_TYPE",
                "FLOAT_TYPE",
                "CHAR_TYPE",
                "BOOL_TYPE",
                "STRING_TYPE",
                "RBRACE"
            ):
                return

            self.avancar()

    # =====================================================
    # PARSE PRINCIPAL
    # =====================================================

    def parse(self):
        while not self.acabou():
            self.declaracao_ou_comando()
        #encerrar a execução do mips de volta para o sistema operacional.
        self.secao_text.append("li $v0, 10")
        self.secao_text.append("syscall")

    # =====================================================
    # DECLARAÇÕES E COMANDOS
    # =====================================================

    def declaracao_ou_comando(self):
        if self.match(
            "INT_TYPE",
            "FLOAT_TYPE",
            "CHAR_TYPE",
            "BOOL_TYPE",
            "STRING_TYPE"
        ):
            self.declaracao()
            return

        # ---------------------------------------------
        # IF
        # ---------------------------------------------

        if self.match("IF"):
            self.if_statement()
            return

        # ---------------------------------------------
        # ELSE órfão
        # ---------------------------------------------

        if self.match("ELSE"):
            token = self.analisaToken()
            self.erros.append(
                f"[ERRO SINTÁTICO] "
                f"Linha {token.linha}: "
                f"'else' sem 'if'"
            )

            self.sincronizar()
            return

        # ---------------------------------------------
        # WHILE
        # ---------------------------------------------

        if self.match("WHILE"):
            self.while_statement()
            return

        # ---------------------------------------------
        # FOR
        # ---------------------------------------------

        if self.match("FOR"):
            self.for_statement()
            return

        # ---------------------------------------------
        # RETURN
        # ---------------------------------------------

        if self.match("RETURN"):
            self.return_statement()
            return

        # ---------------------------------------------
        # BLOCO
        # ---------------------------------------------

        if self.match("LBRACE"):
            self.bloco()
            return

        # ---------------------------------------------
        # ATRIBUIÇÃO
        # ---------------------------------------------

        if self.verificar("IDENTIFIER"):
            self.atribuicao()
            return

        # ---------------------------------------------
        # ERRO
        # ---------------------------------------------

        token = self.analisaToken()

        self.erros.append(
            f"[ERRO SINTÁTICO] "
            f"Linha {token.linha}, coluna {token.coluna}: "
            f"comando ou declaração inválida perto de '{token.lexema}'"
        )

        self.sincronizar()

    # =====================================================
    # BLOCO
    # =====================================================

    def bloco(self):
        self.novo_escopo()
        
        while (not self.verificar("RBRACE") and not self.acabou()):
            self.declaracao_ou_comando()

        if self.acabou():
            self.erros.append("[ERRO SINTÁTICO] ""Fim inesperado do arquivo. ""Bloco '{' não fechado")
            return

        self.consumir("RBRACE", "Esperado '}'")
        self.sair_escopo()

    # =====================================================
    # DECLARAÇÃO
    # =====================================================

    def declaracao(self):
        tipo = self.tokens[self.atual - 1].tipo       
        identificador = self.consumir("IDENTIFIER","Esperado identificador")
        
        if identificador is None:
            return

        #GERA MIPS .DATA CRIA ESPAÇO NA RAM PREENCHIDO COM ZERO
        self.secao_data.append(f"{identificador.lexema}: .word 0")

        # --- CHECAGEM SEMÂNTICA 1: REDECLARAÇÃO NO MESMO ESCOPO ---
        escopo_atual = self.escopo_atual()
        ja_declarada = False
        
        for s in self.tabela_simbolos:
            if s["nome"] == identificador.lexema and s["escopo"] == escopo_atual:
                ja_declarada = True
                self.erros_semanticos.append(
                    f"[ERRO SEMÂNTICO] Variável '{identificador.lexema}' já declarada neste escopo na linha {identificador.linha}."
                )
                break
        
        inicializado = False

        # --- CHECAGEM SEMÂNTICA 2: VALIDAÇÃO DE TIPO NA INICIALIZAÇÃO ---
        if self.match("ASSIGN"):
            inicializado = True
            tipo_valor, reg_expr = self.expressao() 
            
            if tipo_valor != "UNKNOWN" and tipo_valor != tipo:
                self.erros_semanticos.append(
                    f"[ERRO SEMÂNTICO] Variável '{identificador.lexema}' ({tipo}) sendo inicializada com valor do tipo {tipo_valor} na linha {identificador.linha}."
                )

            #GERA MIPS .TEXT STORE WORD
            self.secao_text.append(f"sw {reg_expr}, {identificador.lexema}")
            self.liberar_reg(reg_expr)

        if not ja_declarada:
            self.tabela_simbolos.append({
                "nome":identificador.lexema,
                "tipo": tipo,
                "linha": identificador.linha,
                "inicializado": inicializado,
                "utilizado": False,
                "escopo": escopo_atual
            })

        #declaração de multiplas linhas 
        while self.match("COMMA"):
            identificador= self.consumir("IDENTIFIER","Esperado identificador")
            if identificador is None:
                break
            
            #GERA MIPS .DATA CRIA ESPAÇO NA RAM PREENCHIDO COM ZERO
            self.secao_data.append(f"{identificador.lexema}: .word 0")
            
            ja_declarada=False
            for s in self.tabela_simbolos:
                if s["nome"] == identificador.lexema and s["escopo"] == escopo_atual:
                    ja_declarada=True
                    self.erros_semanticos.append(
                        f"[ERRO SEMÂNTICO] Variável '{identificador.lexema}' já declarada neste escopo na linha {identificador.linha}."
                    )
                    break
            
            inicializado = False
            
            if self.match("ASSIGN"):
                inicializado=True
                tipo_valor, reg_expr = self.expressao()
            
                if tipo_valor != "UNKNOWN" and tipo_valor != tipo:
                        self.erros_semanticos.append(
                            f"[ERRO SEMÂNTICO] Variável '{identificador.lexema}' ({tipo}) sendo inicializada com valor do tipo {tipo_valor} na linha {identificador.linha}."
                        )
            
                #GERA MIPS .TEXT STORE WORD
                self.secao_text.append(f"sw {reg_expr}, {identificador.lexema}")
                self.liberar_reg(reg_expr)            
            
            if not ja_declarada:
                self.tabela_simbolos.append({
                    "nome":identificador.lexema,
                    "tipo": tipo,
                    "linha": identificador.linha,
                    "inicializado": inicializado,
                    "utilizado": False,
                    "escopo": escopo_atual
                })

        self.consumir(
            "SEMICOLON",
            "Esperado ';'"
        )

    # =====================================================
    # ATRIBUIÇÃO
    # =====================================================

    def atribuicao(self):
        ident = self.consumir("IDENTIFIER","Esperado identificador")
        if not ident:
            return

        self.consumir("ASSIGN","Esperado '='")

        tipo_valor, reg_expr = self.expressao()
        
        #GERA MIPS .TEXT STORE WORD
        self.secao_text.append(f"sw {reg_expr}, {ident.lexema}")
        self.liberar_reg(reg_expr)

        self.consumir("SEMICOLON","Esperado ';'")
        simbolo = self.buscar_simbolo(ident.lexema)
        
        #verifica se a variável existe
        if not simbolo:
            self.erros_semanticos.append(
                    f"[ERRO SEMÂNTICO] Tentativa de atribuição em variável não declarada: '{ident.lexema}' na linha {ident.linha}."
                )
            return
        
        #verifica se o tipo bate
        tipo_var = simbolo["tipo"]
        if tipo_valor != "UNKNOWN" and tipo_valor != tipo_var:
            self.erros_semanticos.append(
                f"[ERRO SEMÂNTICO] Variável '{ident.lexema}' ({tipo_var}) recebendo valor do tipo {tipo_valor} na linha {ident.linha}."
            )
        simbolo["inicializado"] = True

    # =====================================================
    # ATRIBUIÇÃO SEM ;
    # =====================================================

    def atribuicao_sem_ponto_virgula(self):
        ident = self.consumir("IDENTIFIER", "Esperando identificador")
        if not ident:
            return 

        self.consumir("ASSIGN","Esperado '='")

        tipo_valor, reg_expr = self.expressao()
        simbolo = self.buscar_simbolo(ident.lexema)
        
        #verifica se a variável existe
        if not simbolo:
            self.erros_semanticos.append(
                    f"[ERRO SEMÂNTICO] Tentativa de atribuição em variável não declarada: '{ident.lexema}' na linha {ident.linha}."
                )
            return
        
        #verifica se o tipo bate
        tipo_var = simbolo["tipo"]
        if tipo_valor != "UNKNOWN" and tipo_valor != tipo_var:
            self.erros_semanticos.append(
                f"[ERRO SEMÂNTICO] Variável '{ident.lexema}' ({tipo_var}) recebendo valor do tipo {tipo_valor} na linha {ident.linha}."
            )
        simbolo["inicializado"] = True
        self.secao_text.append(f"sw {reg_expr}, {ident.lexema}")
        self.liberar_reg(reg_expr)
        

    # =====================================================
    # IF
    # =====================================================

    def if_statement(self):
        self.contador_if +=1
        id_atual = self.contador_if
        
        label_else = f"else_{id_atual}"
        label_fim = f"fim_if{id_atual}"
        self.secao_text.append(f"if{id_atual}:")
        
        token_if = self.tokens[self.atual -1]
        self.consumir("LPAREN","Esperado '(' após if")

        tipo_condicao, reg_cond = self.expressao()
        
        if tipo_condicao != "UNKNOWN" and tipo_condicao != "BOOL_TYPE":
            self.erros_semanticos.append(
                f"[ERRO SEMÂNTICO] A condição do 'if' deve ser booleana, mas recebeu {tipo_condicao} na linha {token_if.linha}."
            )
            
        self.consumir("RPAREN","Esperado ')'")
        # Se a condição for falsa (0), pula direto para o label_else
        self.secao_text.append(f"beq {reg_cond}, $zero, {label_else}")
        self.liberar_reg(reg_cond)
        
        if self.consumir("LBRACE","Esperando '{'"):
            self.bloco()
            
        if(self.verificar("ELSE")):
            #Se houver um ELSE, o bloco do IF deve pular o bloco do ELSE ao terminar
            self.secao_text.append(f"j {label_fim}")
            
        #rótulo do ELSE
        self.secao_text.append(f"{label_else}:")
        if self.match("ELSE"):    
            if self.consumir("LBRACE","Esperando '{'"):
                self.bloco()
            #rótulo do FIM_IF
            self.secao_text.append(f"{label_fim}:")

    # =====================================================
    # WHILE
    # =====================================================

    def while_statement(self):
        self.contador_while+=1
        id_atual = self.contador_while
        label_inicio = f"while{id_atual}"
        label_fim = f"fim_while{id_atual}"
        
        self.secao_text.append(f"{label_inicio}:")
        
        token_while = self.tokens[self.atual -1]
        self.consumir("LPAREN","Esperado '(' após while")

        tipo_condicao, reg_cond = self.expressao()

        if tipo_condicao != "UNKNOWN" and tipo_condicao != "BOOL_TYPE":
            self.erros_semanticos.append(
                f"[ERRO SEMÂNTICO] A condição do 'while' deve ser booleana, mas recebeu {tipo_condicao} na linha {token_while.linha}."
            )

        self.consumir("RPAREN","Esperado ')'")
        
        #Se a condição for 0 (Falsa), quebra o laço e pula pro fim.
        self.secao_text.append(f"beq {reg_cond}, $zero, {label_fim}")
        self.liberar_reg(reg_cond)

        if self.consumir("LBRACE","Esperando '{'"):
            self.bloco()
            
        self.secao_text.append(f"j {label_inicio}")
        self.secao_text.append(f"{label_fim}:")
        
    # =====================================================
    # FOR
    # =====================================================

    def for_statement(self):
        self.contador_for+=1
        id_atual = self.contador_for
        
        label_inicio = f"for{id_atual}"
        label_fim = f"fim_for{id_atual}"
        label_incremento = f"incremento_for{id_atual}"
        label_bloco = f"bloco_for{id_atual}"
                
        token_for= self.tokens[self.atual - 1]
        
        self.consumir("LPAREN","Esperado '(' após for")

        # inicialização
        if self.match("INT_TYPE"):
            self.declaracao()
        else:    
            if not self.verificar("SEMICOLON"):
                self.atribuicao_sem_ponto_virgula()
            self.consumir("SEMICOLON","Esperado ';'")

        #Ancora de inicio do loop MIPS
        self.secao_text.append(f"{label_inicio}:")

        # condição
        if not self.verificar("SEMICOLON"):
            tipo_condicao, reg_cond = self.expressao()
            
            if tipo_condicao != "UNKNOWN" and tipo_condicao != "BOOL_TYPE":
                self.erros_semanticos.append(
                    f"[ERRO SEMÂNTICO] A condição do 'for' deve ser booleana, mas recebeu {tipo_condicao} na linha {token_for.linha}."
                )
            #teste de saída, se for falso, vai pro fim do for    
            self.secao_text.append(f"beq {reg_cond}, $zero, {label_fim}")
            self.liberar_reg(reg_cond)
        #pula incremento e vai para o bloco
        self.secao_text.append(f"j {label_bloco}")

        self.consumir("SEMICOLON","Esperado ';'")
        
        #rótulo do incremento
        self.secao_text.append(f"{label_incremento}:")
        
        # incremento
        if not self.verificar("RPAREN"):
            self.atribuicao_sem_ponto_virgula()
        
        #após o incremento, voltar para avaliar a condição
        self.secao_text.append(f"j {label_inicio}")

        self.consumir("RPAREN","Esperado ')'")
        
        #rótulo bloco for
        self.secao_text.append(f"{label_bloco}:")
            
        if self.consumir("LBRACE","Esperando '{'"):
            self.bloco()

        self.secao_text.append(f"j {label_incremento}")
        self.secao_text.append(f"{label_fim}:")

    # =====================================================
    # RETURN
    # =====================================================

    def return_statement(self):
        tipo_return = "VOID"
        if not self.verificar("SEMICOLON"):
            tipo_return = self.expressao()

        self.consumir("SEMICOLON","Esperado ';' após return")
        return tipo_return

    # =====================================================
    # EXPRESSÃO
    # =====================================================

    def expressao(self):
        if (
            self.verificar("SEMICOLON")
            or self.verificar("RPAREN")
            or self.verificar("EOF")
        ):

            token = self.analisaToken()

            self.erros.append(f"[ERRO SINTÁTICO] Linha {token.linha}: expressão esperada antes de '{token.lexema}'")
            self.avancar()
            return "UNKNOWN"

        return self.or_logico()

    # =====================================================
    # ||
    # =====================================================

    def or_logico(self):
        tipo_esq, reg_esq = self.and_logico()

        while self.match("OR"):
            operador = self.tokens[self.atual-1]
            tipo_dir, reg_dir = self.and_logico()
            
            if tipo_esq == "UNKNOWN" or tipo_dir =="UNKNOWN":
                tipo_esq = "UNKNOWN"
                continue
            
            if tipo_esq != "BOOL_TYPE" or tipo_dir != "BOOL_TYPE":
                self.erros_semanticos.append(f"[ERRO SEMÂNTICO] O operador '||' exige booleanos, mas recebeu {tipo_esq} e {tipo_dir} na linha {operador.linha}.")
                tipo_esq="UNKNOWN"
            else:
                tipo_esq= "BOOL_TYPE"
                
            self.secao_text.append(f"or {reg_esq}, {reg_esq}, {reg_dir}")
            self.liberar_reg(reg_dir)
                
        return tipo_esq, reg_esq

    # =====================================================
    # &&
    # =====================================================

    def and_logico(self):
        tipo_esq, reg_esq = self.igualdade()

        while self.match("AND"):
            operador = self.tokens[self.atual-1]
            tipo_dir, reg_dir = self.igualdade()
            
            if tipo_esq == "UNKNOWN" or tipo_dir =="UNKNOWN":
                tipo_esq = "UNKNOWN"
                continue
            
            if tipo_esq != "BOOL_TYPE" or tipo_dir != "BOOL_TYPE":
                self.erros_semanticos.append(f"[ERRO SEMÂNTICO] O operador '&&' exige booleanos, mas recebeu {tipo_esq} e {tipo_dir} na linha {operador.linha}.")
                tipo_esq="UNKNOWN"
            else:
                tipo_esq = "BOOL_TYPE"
                
            self.secao_text.append(f"and {reg_esq}, {reg_esq}, {reg_dir}")
            self.liberar_reg(reg_dir)
            
        return tipo_esq, reg_esq

    # =====================================================
    # == !=
    # =====================================================

    def igualdade(self):
        tipo_esq, reg_esq = self.comparacao()

        while self.match("EQUAL", "NOT_EQUAL"):
            operador = self.tokens[self.atual-1]
            tipo_dir, reg_dir = self.comparacao()
            if tipo_esq == "UNKNOWN" or tipo_dir =="UNKNOWN":
                tipo_esq = "UNKNOWN"
                continue
            
            if tipo_esq != tipo_dir:
                self.erros_semanticos.append(f"Igualdade [ERRO SEMÂNTICO] Operação inválida entre {tipo_esq} e {tipo_dir} na linha {operador.linha}.")
                tipo_esq="UNKNOWN"
            else:
                tipo_esq = "BOOL_TYPE"
            #MIPS GERAÇÃO DE CÓDIGO    
            if operador.tipo == "EQUAL":
                self.secao_text.append(f"seq {reg_esq}, {reg_esq}, {reg_dir}")
            elif operador.tipo == "NOT_EQUAL":
                self.secao_text.append(f"sne {reg_esq}, {reg_esq}, {reg_dir}")
            
            self.liberar_reg(reg_dir)    
            
        return tipo_esq, reg_esq

    # =====================================================
    # > >= < <=
    # =====================================================

    def comparacao(self):
        tipo_esq, reg_esq = self.termo()

        while self.match("GREATER","GREATER_EQUAL","LESS","LESS_EQUAL"):
            operador = self.tokens[self.atual-1]
            tipo_dir, reg_dir = self.termo()
            
            if tipo_esq == "UNKNOWN" or tipo_dir =="UNKNOWN":
                tipo_esq = "UNKNOWN"
                continue
            
            if tipo_esq != tipo_dir:
                self.erros_semanticos.append(f"Comparacao [ERRO SEMÂNTICO] Operação inválida entre {tipo_esq} e {tipo_dir} na linha {operador.linha}.")
                tipo_esq="UNKNOWN"
            else:
                tipo_esq= "BOOL_TYPE"
                
            if operador.tipo == "GREATER":
                # 1 True 0 False
                #GERA MIPS >
                self.secao_text.append(f"sgt {reg_esq}, {reg_esq}, {reg_dir}")    
            elif operador.tipo == "GREATER_EQUAL":
                #GERA MIPS >=
                self.secao_text.append(f"sge {reg_esq}, {reg_esq}, {reg_dir}")
            elif operador.tipo == "LESS":
                #GERA MIPS <
                self.secao_text.append(f"slt {reg_esq}, {reg_esq}, {reg_dir}")
            elif operador.tipo == "LESS_EQUAL":
                #GERA MIPS <=
                self.secao_text.append(f"sle {reg_esq}, {reg_esq}, {reg_dir}")
            
            self.liberar_reg(reg_dir)    
            
        return tipo_esq, reg_esq

    # =====================================================
    # + -
    # =====================================================

    def termo(self):
        tipo_esq, reg_esq = self.fator()

        while self.match("PLUS", "MINUS"):
            operador = self.tokens[self.atual-1]
            tipo_dir, reg_dir = self.fator()
            
            if tipo_esq == "UNKNOWN" or tipo_dir =="UNKNOWN":
                tipo_esq = "UNKNOWN"
                continue
            
            if tipo_esq != tipo_dir:
                self.erros_semanticos.append(f"Termo [ERRO SEMÂNTICO] Operação inválida entre {tipo_esq} e {tipo_dir} na linha {operador.linha}.")
                tipo_esq="UNKNOWN"
            
            if operador.tipo == "PLUS":
                #GERA MIPS SOMA
                self.secao_text.append(f"add {reg_esq}, {reg_esq}, {reg_dir}")
                self.liberar_reg(reg_dir)
            elif operador.tipo == "MINUS":
                #GERA MIPS SUBTRAÇÃO
                self.secao_text.append(f"sub {reg_esq}, {reg_esq}, {reg_dir}")
                self.liberar_reg(reg_dir)
            
        return tipo_esq, reg_esq
    # =====================================================
    # * /
    # =====================================================

    def fator(self):
        tipo_esq, reg_esq = self.unario()

        while self.match("MULT", "DIV"):
            operador = self.tokens[self.atual-1]
            tipo_dir, reg_dir = self.unario()
            if tipo_esq == "UNKNOWN" or tipo_dir =="UNKNOWN":
                tipo_esq = "UNKNOWN"
                continue
            
            if tipo_esq != tipo_dir:
                self.erros_semanticos.append(f"Fator [ERRO SEMÂNTICO] Operação inválida entre {tipo_esq} e {tipo_dir} na linha {operador.linha}.")
                tipo_esq="UNKNOWN"
                
            if operador.tipo == "MULT":
                #GERA MIPS MULTIPLICAÇÃO
                self.secao_text.append(f"mult {reg_esq}, {reg_dir}")
                self.secao_text.append(f"mflo {reg_esq}")
                self.liberar_reg(reg_dir)
            elif operador.tipo == "DIV":
                #GERA MIPS DIVISÃO INTEIRA
                self.secao_text.append(f"div {reg_esq}, {reg_dir}")
                self.secao_text.append(f"mflo {reg_esq}")
                self.liberar_reg(reg_dir)
            
        return tipo_esq, reg_esq
            

    # =====================================================
    # ! -
    # =====================================================

    def unario(self):
        if self.match("NOT", "MINUS"):
            operador = self.tokens[self.atual-1]
            tipo_operando = self.unario() # Chamada recursiva para pegar o lado direito
            
            # 1. Se já vier com erro, propaga o veneno
            if tipo_operando == "UNKNOWN":
                return "UNKNOWN"
            
            # 2. Checagem para o NOT (!)
            if operador.tipo == "NOT":
                if tipo_operando != "BOOL_TYPE":
                    self.erros_semanticos.append(
                        f"[ERRO SEMÂNTICO] Operador '!' exige um booleano, mas recebeu {tipo_operando} na linha {operador.linha}."
                    )
                    return "UNKNOWN"
                return "BOOL_TYPE"
            
            # 3. Checagem para o MINUS (-)
            elif operador.tipo == "MINUS":
                if tipo_operando not in ("INT_TYPE", "FLOAT_TYPE"):
                    self.erros_semanticos.append(
                        f"Unario [ERRO SEMÂNTICO] Operador '-' exige um número, mas recebeu {tipo_operando} na linha {operador.linha}."
                    )
                    return "UNKNOWN"
                return tipo_operando # Mantém o tipo (ex: -INT continua sendo INT)

        # Se não for uma operação unária, simplesmente repassa para o primário 
        # e retorna DE VOLTA o que o primário descobrir.
        return self.primario()

    # =====================================================
    # PRIMÁRIOS
    # =====================================================

    def primario(self):
        token = self.analisaToken()
        # Se for um número inteiro
        if self.match("INT_LITERAL"):
            reg = self.alocar_reg()
            self.secao_text.append(f"li {reg}, {token.lexema}")
            return "INT_TYPE", reg
            
        # Se for um decimal
        if self.match("FLOAT_LITERAL"):
            return "FLOAT_TYPE"

        # Se for texto ou char
        if self.match("STRING_LITERAL"):
            return "STRING_TYPE"
        if self.match("CHAR_LITERAL"):
            return "CHAR_TYPE"

        # Se for booleano
        if self.match("TRUE", "FALSE"):
            return "BOOL_TYPE"
        
        # SE FOR UMA VARIÁVEL: Aqui entra a Semântica!
        if self.match("IDENTIFIER"):
            simbolo = self.buscar_simbolo(token.lexema)
            if not simbolo:
                self.erros_semanticos.append(f"[ERRO SEMÂNTICO] Variável '{token.lexema}' não declarada na linha {token.linha}.")
                return "UNKNOWN" # Retorna tipo desconhecido para evitar quebrar o parser
            simbolo["utilizado"] = True
            if not simbolo["inicializado"]:
                print(f"[AVISO] Variável '{token.lexema}' usada sem ser inicializada na linha {token.linha}.")
            reg = self.alocar_reg()
            self.secao_text.append(f"lw {reg}, {simbolo["nome"]}")
            return simbolo["tipo"], reg
            
        if self.match("LPAREN"):
            tipo_exp= self.expressao()
            self.consumir("RPAREN", "Esperado')'")
            return tipo_exp

        self.erros.append(f"[ERRO SINTÁTICO] Expressão inválida perto de '{token.lexema}'")
        self.avancar()
        return "UNKNOWN"